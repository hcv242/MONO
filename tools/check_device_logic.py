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

def expr(text, args):
    t = text.replace("\\,", ",").replace("&&", " and ").replace("||", " or ")
    t = re.sub(r"\$([if])(\d+)", lambda m: "(%s(A[%s]))" % ({"i": "int", "f": "float"}[m.group(1)], int(m.group(2)) - 1), t)
    t = re.sub(r"(?<![/])/(?![/])", "//" if "$f" not in text else "/", t)
    return eval(t, {"A": args, "max": max, "min": min, "int": int, "float": float, "exp": math.exp, "pow": pow})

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
            elif st.get("open", a[1] if len(a) > 1 else 0): out(0, m)
        elif op == "expr":
            v = st.setdefault("v", [0] * 9)
            if m != "bang": v[inlet:inlet + len(m)] = m
            if inlet == 0: out(0, [int(expr(b["text"][5:], v))])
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
        elif op == "deferlow": out(0, m)
        elif op in ("uzi", "-", "coll"): pass               # rebuilds the menus: not looked at here
        elif op == "prepend": out(0, a + m)
        elif op == "+": out(0, [num() + a[0]])
        elif op == "i":
            if inlet == 1: st["v"] = num()
            else: out(0, [st.get("v", a[0] if a else 0)])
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
sim = Sim(set(coll))
lengths = sorted({FIRST, len(defaults), *range(FIRST, len(defaults))}, reverse=True)
for nv in lengths + [FIRST, len(defaults), FIRST]:          # also shorter after longer and back
    data = [["P%d" % s] + [s * 1000 + k for k in range(nv)] for s in range(32)]
    for s, d in enumerate(data):
        d[1 + MODE] = s % 9 if s < 27 else s - 5
        if nv > TYPE: d[1 + TYPE] = s // 9 if s < 27 else 0
    sim.got = []
    sim.out(pattr, 0, sum(data, []))
    got = {m[0]: m[1:] for _, _, m in sim.got if len(m) > 1}
    want = {s + 1: d + defaults[nv:] for s, d in enumerate(data)}
    for w in want.values():                                # LP / BP / HP moved from Filter Type into Filter Mode
        if w[1 + MODE] < 9: w[1 + MODE] += 9 * w[1 + TYPE]
        w[1 + TYPE] = 0
    if got != want: bad.append("presets saved with %d values do not restore" % nv)
for n in (1, 32, 32 * FIRST, 32 * (len(defaults) + 2), 32 * (FIRST + 1) + 5):
    sim.got = []
    sim.out(pattr, 0, [0] * n)
    if any(len(m) > 1 for _, _, m in sim.got): bad.append("a damaged list of %d items was accepted" % n)
print("presets: %d values each, saved lists of %d to %d values restore" % (len(defaults), FIRST, len(defaults)))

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

# ---- fold modules
this = find(is_text("live.thisdevice"))
scripts = {i for i, b in box.items() if b.get("text") == "thispatcher"}
names = {b["varname"]: b for b in box.values() if "varname" in b}
if len(names) != sum("varname" in b for b in box.values()): bad.append("a scripting name is used twice")
buttons = sorted((i for i, b in box.items() if b.get("varname", "").endswith(" Open")),
                 key=lambda i: box[i]["presentation_rect"][1])
width0 = P["devicewidth"]
sim = Sim(scripts | {this})
# the panels as drawn: everything right of the closed device, split by the grey module frames
frames = sorted((b for b in box.values() if b["maxclass"] == "panel" and b.get("presentation") and b.get("rounded") == 4
                 and b["presentation_rect"][0] >= width0), key=lambda b: b["presentation_rect"][0])
if len(frames) != len(buttons): bad.append("%d buttons but %d panels" % (len(buttons), len(frames)))
parts = []
for k, f in enumerate(frames):
    x0 = f["presentation_rect"][0]; x1 = frames[k + 1]["presentation_rect"][0] if k + 1 < len(frames) else 1e9
    parts.append([b for b in box.values() if b.get("presentation") and b["presentation_rect"][2] < P["devicewidth"]
                  and x0 <= b["presentation_rect"][0] + b["presentation_rect"][2] / 2 < x1])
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

for b in sorted(set(bad)): print("FAIL:", b)
sys.exit(1 if bad else 0)
