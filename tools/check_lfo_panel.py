#!/usr/bin/env python3
"""Runs the LFO panel in the simulation of maxsim.py: drawing, the shapes and rhythms, the tabs, keeping the points with the set and
the LFOs with the presets, recall by menu and by program change. The plugin must get the right values, and nothing else.
Usage: python3 tools/check_lfo_panel.py   (from the repository root)"""
import math, re
from maxsim import Device, Plugin, load, plugin_params
P = load(); info = dict(plugin_params()); MAX = info["L1 P01"][1]
SHAPE = [1 + x * 2121 + y * 21 + c + 10 for x, y, c in ((0, 0, 0), (384, 100, 0), (768, 0, 0))] + [0] * 29      # a triangle
assert [info["L1 P%02d" % (k + 1)][2] for k in range(32)] == SHAPE
plugin = Plugin(); have = plugin.now               # what the plugin has
def take(d): d.flush(); return plugin.take(d)
def pts(l):
    out = []
    for k in range(32):
        v = have["L%d P%02d" % (l, k + 1)] * MAX; assert abs(v - round(v)) < .01; v = round(v)
        if v: v -= 1; out.append([v // 2121 / 48, v % 2121 // 21 / 100, (v % 21 - 10) / 10])
    return out
close = lambda a, b, e=1e-6: len(a) == len(b) and all(abs(p - q) < e for x, y in zip(a, b) for p, q in zip(x, y))
def fn(d): return d.S[d.name["LFO Editor"]]
def edit(d, p): fn(d)["p"] = sorted(p); d.out(d.name["LFO Editor"], 3, "bang")
TRI = [[0, 0, 0], [8, 1, 0], [16, 0, 0]]
def keeps(d):
    """what the Live set holds"""
    s = {}
    for i, b in d.box.items():
        v = b.get("saved_attribute_attributes", {}).get("valueof")
        if v and i in d.S and "v" in d.S[i]: s[v["parameter_longname"]] = d.S[i]["v"]
    return s

d = Device(P).start(); take(d)
assert all(close(pts(l), TRI) for l in range(1, 9)) and close(fn(d)["p"], TRI), fn(d)
assert not any(k.startswith("LFO") and k.endswith("Data") for k in keeps(d)), "a new device writes its set"
# drawing: only the LFO of the tab, only when something changes
SH = [[0, 0, 0], [4, 1, .5], [8.25, .33, -.5], [16, 1, 0]]
edit(d, SH); assert take(d) == 32 and close(pts(1), SH) and close(pts(2), TRI) and fn(d)["p"] == SH
d.set("LFO Tab", 4); assert take(d) == 0 and close(fn(d)["p"], TRI)
edit(d, [[0.013, 1, 0], [15.99, .004, -1]]); take(d); assert close(pts(5), [[1 / 48, 1, 0], [768 / 48, 0, -1]]) and close(pts(1), SH), pts(5)
d.set("LFO Tab", 0); assert take(d) == 0 and close(fn(d)["p"], SH)
edit(d, []); take(d); assert pts(1) == []
full = [[k / 2, k % 20 / 20, 0] for k in range(32)]
edit(d, full); take(d); assert close(pts(1), full) and fn(d)["clickadd"] == [0]
edit(d, full[:31]); take(d); assert fn(d)["clickadd"] == [1]
edit(d, full + [[15.9, 1, 0]]); take(d); assert len(pts(1)) == 32
# shapes and rhythms
menu = [i for i, b in d.box.items() if b["maxclass"] == "umenu" and (b.get("items") or [""])[0] == "SHAPES"][0]
titles = [q.strip() for q in " ".join(d.box[menu]["items"]).split(",")][1:]; seen = set()
for l in range(1, 9):
    d.set("LFO Tab", l - 1); take(d)
    for k, name in enumerate(titles, 1):
        d.out(menu, 0, [k]); assert take(d) == 32; p = pts(l); assert close(fn(d)["p"], p), name; seen.add(str(p))
        assert p[0][0] == 0 and p[-1][0] >= 15.97 and all(a[0] < b[0] for a, b in zip(p, p[1:])), (name, p)
assert len(seen) == len(titles)
assert fn(d)["snap2grid"] == [3]; d.set("LFO Snap", 0); assert fn(d)["snap2grid"] == [0]; d.out(menu, 0, [2]); take(d); assert fn(d)["snap2grid"] == [0]
d.set("LFO Snap", 1); d.out(menu, 0, [3]); take(d); assert fn(d)["snap2grid"] == [3]
d.set("LFO Grid", 0); assert abs(fn(d)["gridstep_x"][0] - 4) < 1e-6
# the arrows: a quarter of the shape at a time, one LFO only, round and back to exactly what was drawn
def turn(d, by): d.out(d.name["LFO Turn " + ("Right" if by > 0 else "Left")], 0, "bang"); return take(d)
d.set("LFO Tab", 2); edit(d, TRI); take(d); other = pts(1)
for by, want_ in ((1, [[0, .5, 0], [4, 0, 0], [12, 1, 0], [16, .5, 0]]), (1, [[0, 1, 0], [8, 0, 0], [16, 1, 0]]), (-1, [[0, .5, 0], [4, 0, 0], [12, 1, 0], [16, .5, 0]]), (-1, TRI), (-1, [[0, .5, 0], [4, 1, 0], [12, 0, 0], [16, .5, 0]]), (1, TRI)):
    assert turn(d, by) == 32 and close(pts(3), want_) and close(fn(d)["p"], want_) and pts(1) == other, (by, pts(3))
def level(p, x):
    i = sum(q[0] <= x for q in p)
    if i in (0, len(p)): return p[min(i, len(p) - 1)][1]
    a, b = p[i - 1], p[i]; g = (x - a[0]) / (b[0] - a[0]); h = .91 * (1.2 * abs(b[2])) ** .41 if b[2] else 0; k = h / (1 - h)      # as LfoShape in the plugin
    if k: g = (math.exp(k * g) - 1) / (math.exp(k) - 1) if b[2] > 0 else 1 - (math.exp(k * (1 - g)) - 1) / (math.exp(k) - 1)
    return a[1] + (b[1] - a[1]) * g
turned = 0
for g, lines in enumerate((4, 6, 8, 12, 16, 24, 32)):
    d.set("LFO Grid", g)
    for k in list(range(1, len(titles) + 1)) + [0]:
        if k: d.out(menu, 0, [k])
        else: edit(d, [[2, .3, 0], [5, 1, -.6], [5.5, .2, 0], [13, .9, .4]])
        take(d); p = pts(3); last = p
        for n in range(1, lines + 1):
            turn(d, 1); q = pts(3); assert all(a[0] < b[0] for a, b in zip(q, q[1:])) and len(q) <= 32
            if q == last and n < lines and len(p) > 28: continue             # no room for the points it takes
            for j in range(97):
                x = (j + .5) / 97 * 16; y = (x + 16. * n / lines) % 16
                if min(abs(y - z[0]) for z in q) > .05: assert abs(level(p, x) - level(q, y)) < .05, (titles[k - 1], lines, n, x, level(p, x), level(q, y))
            last = q; turned += 1
        assert close(pts(3), p), (titles[k - 1], lines)
d.set("LFO Grid", 0); edit(d, SH); take(d); d.set("LFO Tab", 0); take(d); turn(d, 1); d.set("LFO Tab", 2); assert close(pts(3), SH); turn(d, 1); turn(d, -1); assert close(pts(3), SH); d.set("LFO Tab", 7)      # another tab begins anew
# with the set and back
want = {l: pts(l) for l in range(1, 9)}; d.set("L6 F1 Cutoff", 36.); d.set("L2 O1 Harm", -40); d.set("L1 O1 Level", 70); d.set("L3 Rate", 8); d.set("L8 F1 Env", 40.); d.set("L8 Rate", 5); take(d); kept = dict(have)
s = keeps(d); assert sum(k.startswith("LFO ") and k.endswith("Data") for k in s) == 8
have.clear(); d = Device(P, s).start(); take(d); assert have == kept and all(pts(l) == want[l] for l in want) and close(fn(d)["p"], pts(8)) and keeps(d) == s

# presets: save to 5, change, load 1 (never saved: default), load 5, and by program change
def save(d, n): i = [i for i, b in d.box.items() if b["maxclass"] == "umenu" and "SAVE" in " ".join(b.get("items") or [])[:12]][0]; d.out(i, 0, [n])
top = [i for i, b in d.box.items() if b["maxclass"] == "umenu" and "SAVE" not in " ".join(b.get("items") or [])[:12] and i != menu and (b.get("items") or [""])[0] != "CUTOFF"]
assert len(top) == 1; loadp = lambda d, n: d.out(top[0], 0, [n - 1])
def prog(d, n): m = d.find("midiin")[0]; d.out(m, 0, [192]); d.out(m, 0, [n - 1])
class Near(dict):                               # a preset is normalized by another sum than a knob: the last digits can differ
    def __eq__(self, o): return set(self) == set(o) and all(abs(self[k] - o[k]) < 1e-6 for k in self)
    def __ne__(self, o): return not self == o
snd = lambda: Near(have)
five = snd(); save(d, 5); take(d); assert snd() == five
loadp(d, 1); take(d); init = snd(); assert all(close(pts(l), TRI) for l in want) and d.value("L3 Rate") == 3 and close(fn(d)["p"], TRI)
loadp(d, 5); n5 = take(d); assert snd() == five and d.value("L3 Rate") == 8 and d.value("L8 F1 Env") == 40 and d.value("L2 O1 Harm") == -40 and d.value("L1 O1 Level") == 70 and close(fn(d)["p"], pts(8))
loadp(d, 5); assert take(d) == 0, "loading the same preset again sends something"
prog(d, 1); assert plugin.take(d) == 1 and snd() == init, "not all there before the note"
take(d); assert snd() == init and d.value("L3 Rate") == 3 and close(fn(d)["p"], TRI)
prog(d, 5); take(d); assert snd() == five and close(fn(d)["p"], pts(8)); prog(d, 5); assert plugin.take(d) == 1 and snd() == five; take(d); assert snd() == five
# an edit in between must not hide from the comparison
d.set("L3 Rate", 2); d.out(menu, 0, [4]); take(d); assert snd() != five; prog(d, 5); take(d); assert snd() == five and d.value("L3 Rate") == 8
d.set("L3 Rate", 2); take(d); loadp(d, 5); take(d); assert snd() == five
prog(d, 1); prog(d, 5); prog(d, 1); take(d); assert snd() == init and d.value("L3 Rate") == 3
# ... and the presets with the set
s = keeps(d); have.clear(); d = Device(P, s).start(); take(d); assert snd() == init
loadp(d, 5); take(d); assert snd() == five
for n in range(1, 33): save(d, n)
take(d); s = keeps(d); assert len(s["Preset LFO Data"]) == 70 * 257
d = Device(P, s).start(); take(d); loadp(d, 32); take(d); assert snd() == five
print("LFO panel: all checks passed (%d shapes, %d turned)" % (len(titles), turned))
