#!/usr/bin/env python3
"""Runs the device in the simulation of maxsim.py:
  * presets: saved and restored; the ones saved up to 1.5.1 are taken over
  * the ENV / MOD / LFO buttons: open panels sit side by side without gaps, closed ones are out of sight, the width fits
  * the tabs of OSC, FILTER, ENVELOPES and LFO, and the Plaits knobs: what belongs in view is there, and nothing lies over it
Usage: python3 tools/check_device_logic.py   (from the repository root; exits 1 on a problem)"""
import itertools, json, re, subprocess, sys
from maxsim import Device, LIVE, atoms, load
P = load(); bad = []; new = Device(P).start(); new.take(); box = new.box

# ---- presets up to 1.5.1: 32 of them, in the order of that time (its device is in the repository's history; the names are repeated here)
src = open("m4l/make_amxd.py").read(); a = src.index("PRESET_ORDER = ["); env = {}
exec(src[a:src.index("_found = {}", a)], env)
OLD, NEW = env["OLD_ORDER"], env["PRESET_ORDER"]
assert len(OLD) == 250
lim = {}
for b in box.values():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {})
    if b.get("varname") in NEW: lim[b["varname"]] = (0, len(v["parameter_enum"]) - 1) if "parameter_enum" in v else (v["parameter_mmin"], v["parameter_mmax"])
start = {n: new.value(n) for n in NEW}
def top(d): return [i for i, b in d.box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] not in ("SHAPES", "SAVE")][0]
MOD = lambda s: 0 if s < 3 or 12 <= s <= 14 else 10 if s == 15 else s - 2
for nv in (250, 202, 190, 123, 114):                     # lengths of released versions, from 1.0.8 on
    data, want = [], []
    for s in range(32):
        row, w = [], dict(start)
        for k, n in enumerate(OLD[:nv]):
            if not n: row.append(s * k % 7); continue
            lo, hi = lim[n]; v = lo + (s * 7 + k * 3) % 32 / 31 * (hi - lo)
            if isinstance(start[n], int): v = int(v)
            if n.endswith(" From"): v = (s + k) % 16; w[n] = MOD(v)
            else: w[n] = v
            row.append(v)
        data += ["Old%d" % (s + 1)] + row; want.append(w)
    d = Device(P, {"Preset Data": data}).start(); d.flush()
    for s in (0, 5, 17, 31):
        d.out(top(d), 0, [s]); d.flush()
        for n in NEW:
            if abs(d.value(n) - want[s][n]) > 1e-6 * max(1, abs(want[s][n])): bad.append("old preset with %d values: %s is %s, not %s" % (nv, n, d.value(n), want[s][n]))
        if d.S[[i for i, b in box.items() if b["maxclass"] == "textedit"][0]]["v"] != ["Old%d" % (s + 1)]: bad.append("old preset lost its name")
for n in (1, 32, 32 * 41, 32 * 253, 32 * 100 + 5):                    # damaged: the presets stay as in a new device
    d = Device(P, {"Preset Data": [0] * n}).start(); d.out(top(d), 0, [3]); d.flush()
    if any(d.value(k) != start[k] for k in NEW): bad.append("a damaged list of %d items was accepted" % n)
# this version's own, saved and loaded, and before the old ones where both are there
d = Device(P, {"Preset Data": data}).start()
save = [i for i, b in box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "SAVE"][0]
chosen = {n: lim[n][1] if isinstance(start[n], int) else (lim[n][0] * .25 + lim[n][1] * .75) for n in NEW}
for n, v in chosen.items(): d.set(n, v)
d.flush(); d.out(save, 0, [7]); d.flush()
kept = {v["parameter_longname"]: d.S[i]["v"] for i, b in box.items() for v in [b.get("saved_attribute_attributes", {}).get("valueof")] if v and "v" in d.S.get(i, {})}
d = Device(P, kept).start(); d.out(top(d), 0, [6]); d.flush()
if any(abs(d.value(n) - chosen[n]) > 1e-6 * abs(chosen[n]) for n in NEW): bad.append("a saved preset doesn't come back")
d.out(top(d), 0, [5]); d.flush()
if any(abs(d.value(n) - want[5][n]) > 1e-6 * max(1, abs(want[5][n])) for n in NEW): bad.append("the old presets are gone after a save")
print("presets: %d values each; those saved since 1.0.8 are taken over" % len(NEW))

# ---- every control shows its own unit in Live's automation: nothing but these may be a bare number
for b in box.values():
    v = b.get("saved_attribute_attributes", {}).get("valueof", {})
    if v.get("parameter_type") in (0, 1) and not v.get("parameter_invisible") and v.get("parameter_unitstyle") in (0, 1, None) and v["parameter_longname"] != "Preset Slot":
        bad.append("%s has no unit" % v["parameter_longname"])
longs = [b["saved_attribute_attributes"]["valueof"]["parameter_longname"] for b in box.values() if "valueof" in b.get("saved_attribute_attributes", {})]
if len(set(longs)) != len(longs): bad.append("a Live name is used twice")
if len(new.name) != sum("varname" in b for b in box.values()): bad.append("a scripting name is used twice")

# ---- what is in view, in every combination of open panels and in turn every tab
width0 = P["devicewidth"]; d = Device(P).start()
btn = sorted((n for n in d.name if n.endswith(" Open")), key=lambda n: box[d.name[n]]["presentation_rect"][1])
frames = sorted((n for n, i in d.name.items() if box[i]["maxclass"] == "panel" and box[i].get("rounded") == 4 and box[i]["presentation_rect"][0] >= width0
                 and box[i].get("presentation")), key=lambda n: box[d.name[n]]["presentation_rect"][0])
if len(frames) != len(btn): bad.append("%d buttons but %d panels" % (len(btn), len(frames)))
fixed = {i: list(b["presentation_rect"]) for i, b in box.items() if b.get("presentation") and not b.get("varname")}
KINDS = LIVE + ("umenu", "function", "textedit", "lcd")
def view():
    r = dict(fixed); r.update({d.name[n]: v for n, v in d.at.items()})
    return {i: v for i, v in r.items() if v[0] < d.width}
def look(what):
    v = view(); c = [(i, q) for i, q in v.items() if box[i]["maxclass"] in KINDS]
    for i, q in v.items():
        if box[i]["maxclass"] in ("live.comment", "panel"): continue          # a caption's box is wider than its text
        if q[0] < 0 or q[0] + q[2] > d.width + .01 or q[1] < 0 or q[1] + q[3] > 169.01: bad.append("%s: %s sticks out at %s" % (what, box[i].get("varname", box[i].get("text")), q))
    for (i, p), (j, q) in itertools.combinations(c, 2):
        if p[0] < q[0] + q[2] - .5 and q[0] < p[0] + p[2] - .5 and p[1] < q[1] + q[3] - .5 and q[1] < p[1] + p[3] - .5:
            over = min(p[1] + p[3], q[1] + q[3]) - max(p[1], q[1])           # the lowest part of a dial's box is empty
            if "live.dial" not in (box[i]["maxclass"], box[j]["maxclass"]) or over > 15: bad.append("%s: %s lies over %s" % (what, box[i].get("varname", i), box[j].get("varname", j)))
    return {box[i].get("varname") for i, _ in c}
ENVS = ("Amp", "Filter", "Pitch", "Mod")
OWN = [("Velocity Sens", "Osc Phase", "Sub Level dB")] + [tuple("O%d %s" % (o, n) for n in ("Vel Sens", "Phase", "Sub Level")) for o in (2, 3)]
F1, F2 = ("Filter Mode", "Cutoff Hz", "Filter Env Amount"), ("F2 Mode", "F2 Cutoff", "F2 Env")
ONLY = {0: "Level", 1: "Harm", 2: "Timbre", 3: "Morph", 4: "Aux", 5: "F1 Cutoff", 6: "F1 Reso", 7: "F1 Env"}
plaits = [0, 0, 0]
def expect(st, osc, flt, env, lfo):
    d.flush(); d.take(); what = "panels %s, osc %d, filter %d, env %d, lfo %d" % (st, osc + 1, flt + 1, env + 1, lfo + 1); v = look(what); x = width0
    for f, o in zip(frames, st):
        q = d.at[f]
        if o:
            if abs(q[0] - x) > .01: bad.append("%s: a panel is at %g, not %g" % (what, q[0], x))
            x = q[0] + q[2] + 4
        elif sum(st) and q[0] < d.width: bad.append("%s: a closed panel is in view" % what)
    if abs(d.width - x) > .01: bad.append("%s: width %g, not %g" % (what, d.width, x))
    def must(names, yes):
        for n in names:
            if (n in v) != bool(yes): bad.append("%s: %s is %s view" % (what, n, "not in" if yes else "in"))
    for o in range(3):
        must([("Wave", "O2 Wave", "O3 Wave")[o], ("Osc Level dB", "O2 Level", "O3 Level")[o], ("Tune", "O2 Tune", "O3 Tune")[o]], o == osc)
        must(OWN[o], o == osc and not plaits[o]); must(["O%d %s" % (o + 1, n) for n in ("Harmonics", "Timbre", "Morph", "Aux")], o == osc and plaits[o])
    must(F1, flt == 0); must(F2, flt == 1); must(["Osc Tab", "Filter Tab", "Ignore Note Off"], True)
    for k, e in enumerate(ENVS): must([e + " Attack", e + " Release"], st[0] and k == env)
    must(["Mod %d Amount" % k for k in range(1, 7)], st[1])
    for l in range(8): must(["L%d Rate" % (l + 1), "L%d Bipolar" % (l + 1)] + ["L%d %s" % (l + 1, q) for q in (("O1 " + ONLY[l], "O3 " + ONLY[l]) if l < 5 else (ONLY[l],))], st[2] and l == lfo)
    must(["LFO Tab", "LFO Editor", "LFO Grid"], st[2])
states = list(itertools.product((0, 1), repeat=len(btn))); n = 0
for k, st in enumerate(states + states[::-1] + states[1::2] + states[::2]):
    osc, flt, env, lfo = k % 3, k // 2 % 2, k * 3 % 4, k * 5 % 8
    if k % 3 == 1: o = k % 7 % 3; plaits[o] = 1 - plaits[o]; d.set(("Wave", "O2 Wave", "O3 Wave")[o], (12 if k % 2 else 35) if plaits[o] else (11 if k % 2 else 0))
    for b, o in zip(btn, st): d.set(b, o)
    for t, v in (("Osc Tab", osc), ("Filter Tab", flt), ("Envelope Tab", env), ("LFO Tab", lfo)): d.set(t, v)
    expect(st, osc, flt, env, lfo); n += 1
for lfo in range(8): d.set("LFO Tab", lfo); [d.set(b, 1) for b in btn]; expect((1, 1, 1), osc, flt, env, lfo)
# a set saved with other tabs and panels opens like that
d = Device(P, {btn[2]: 1, "Osc Tab": 2, "Filter Tab": 1, "LFO Tab": 6, "O3 Wave": 20}).start(); plaits = [0, 0, 1]; expect((0, 0, 1), 2, 1, 0, 6)
print("panels and tabs: %d states checked (%s)" % (n + 9, ", ".join(btn)))
for b in sorted(set(bad))[:30]: print("FAIL:", b)
sys.exit(1 if bad else 0)
